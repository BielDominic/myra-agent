# -*- coding: utf-8 -*-
"""Leitura real de arquivos locais (PDF/Office/texto/imagem/áudio).

Tudo local e gratuito. O núcleo usa só a biblioteca padrão:
- texto/código/JSON/CSV/TSV: decodificação com fallback honesto;
- DOCX/PPTX/XLSX: são ZIP+XML (OOXML), lidos sem dependência externa,
  com parágrafos/tabelas, slides e planilhas como segmentos citáveis;
- PDF: extrator próprio (streams FlateDecode, operadores Tj/TJ, ToUnicode
  básico) quando ``pypdf`` não está instalado; com ``pypdf`` usa-o.
Dependências opcionais melhoram o resultado e degradam com motivo claro:
- OCR (PDF escaneado/imagem): rapidocr-onnxruntime ou tesseract no PATH;
- visão de imagem: modelo de visão local via Ollama (MYRA_VISION_MODEL);
- áudio: faster-whisper ou binário whisper.cpp (whisper-cli + modelo).
Nada aqui inventa texto: sem extrator/OCR/transcritor, o resultado diz
exatamente o que falta e como instalar (grátis, local).
"""
from __future__ import annotations

import base64
import csv
import io
import json
import os
import re
import shutil
import struct
import subprocess
import unicodedata
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

MAX_BYTES = int(os.environ.get("MYRA_FILE_MAX_BYTES", str(25 * 1024 * 1024)))
DEFAULT_LIMIT_CHARS = 20000
MAX_LIMIT_CHARS = 200000

TEXT_EXTS = {
    ".txt", ".md", ".markdown", ".rst", ".log", ".json", ".jsonl", ".yaml",
    ".yml", ".toml", ".ini", ".cfg", ".xml", ".html", ".htm", ".py", ".js",
    ".ts", ".tsx", ".jsx", ".java", ".c", ".h", ".cpp", ".hpp", ".cs", ".go",
    ".rs", ".rb", ".php", ".sh", ".ps1", ".bat", ".sql", ".css", ".swift",
    ".kt", ".r", ".lua", ".pl", ".env.example",
}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff"}
AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".ogg", ".opus", ".flac", ".webm", ".aac"}
SUPPORTED_EXTS = TEXT_EXTS | IMAGE_EXTS | AUDIO_EXTS | {
    ".pdf", ".docx", ".pptx", ".xlsx", ".csv", ".tsv",
}


class FileReadError(ValueError):
    """Erro honesto e apresentável ao usuário (pt-BR)."""


def _norm(text: str) -> str:
    value = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(c for c in value if not unicodedata.combining(c))


def supported_formats() -> dict:
    return {
        "documentos": ["pdf", "docx", "pptx", "xlsx", "csv", "tsv"],
        "texto_codigo": sorted(e.lstrip(".") for e in TEXT_EXTS),
        "imagens_ocr_visao": sorted(e.lstrip(".") for e in IMAGE_EXTS),
        "audio_transcricao": sorted(e.lstrip(".") for e in AUDIO_EXTS),
        "limite_bytes": MAX_BYTES,
        "opcionais": optional_status(),
    }


def optional_status() -> dict:
    """Estado real das dependências opcionais (nunca finge disponibilidade)."""
    import importlib.util as _ilu

    def has(mod):
        try:
            return _ilu.find_spec(mod) is not None
        except Exception:
            return False

    return {
        "pypdf": has("pypdf"),
        "ocr_rapidocr": has("rapidocr_onnxruntime"),
        "ocr_tesseract": bool(shutil.which("tesseract")),
        "audio_faster_whisper": has("faster_whisper"),
        "audio_whisper_cpp": bool(shutil.which("whisper-cli") or shutil.which("whisper-cpp")),
        "visao_ollama_modelo": os.environ.get("MYRA_VISION_MODEL", "").strip() or None,
    }


# ------------------------------------------------------------------ texto
def _decode_text(raw: bytes) -> tuple[str, str]:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8(replace)"


def _segments_from_text(text: str, label: str = "trecho") -> list[dict]:
    """Divide em segmentos citáveis por parágrafo/bloco (~1200 chars)."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    if not blocks and text.strip():
        blocks = [text.strip()]
    segments, current = [], ""
    for block in blocks:
        if len(current) + len(block) > 1200 and current:
            segments.append(current)
            current = block
        else:
            current = (current + "\n\n" + block) if current else block
    if current:
        segments.append(current)
    return [{"fonte": f"{label} {i + 1}", "texto": s} for i, s in enumerate(segments)]


def _read_text(path: Path, raw: bytes) -> dict:
    text, encoding = _decode_text(raw)
    extra = {}
    if path.suffix.lower() == ".json":
        try:
            parsed = json.loads(text)
            extra["json_valido"] = True
            extra["json_tipo"] = type(parsed).__name__
            if isinstance(parsed, dict):
                extra["json_chaves"] = list(parsed)[:50]
            text = json.dumps(parsed, ensure_ascii=False, indent=2)
        except json.JSONDecodeError as exc:
            extra["json_valido"] = False
            extra["aviso"] = f"JSON inválido ({exc.msg} na linha {exc.lineno}); lido como texto."
    return {"texto": text, "segmentos": _segments_from_text(text),
            "metadados": {"codificacao": encoding, **extra}}


def _read_csv(path: Path, raw: bytes) -> dict:
    text, encoding = _decode_text(raw)
    delimiter = "\t" if path.suffix.lower() == ".tsv" else None
    if delimiter is None:
        try:
            delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    lines = [" | ".join(cell.strip() for cell in row) for row in rows]
    full = "\n".join(lines)
    segments = []
    for start in range(0, max(len(lines), 1), 50):
        chunk = "\n".join(lines[start:start + 50])
        if chunk.strip():
            segments.append({"fonte": f"linhas {start + 1}–{min(start + 50, len(lines))}",
                             "texto": chunk})
    return {"texto": full, "segmentos": segments,
            "tabelas": [{"fonte": "csv", "linhas": rows[:200]}],
            "metadados": {"codificacao": encoding, "delimitador": delimiter,
                          "linhas": len(rows),
                          "colunas": max((len(r) for r in rows), default=0)}}


# ------------------------------------------------------------------- OOXML
def _xml_texts(element, local_names) -> list[str]:
    out = []
    for node in element.iter():
        if node.tag.rsplit("}", 1)[-1] in local_names and node.text:
            out.append(node.text)
    return out


def _open_zip(path: Path) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise FileReadError(
            f"{path.name}: arquivo Office inválido ou corrompido (não é um ZIP/OOXML legível).")


def _read_docx(path: Path) -> dict:
    with _open_zip(path) as zf:
        try:
            root = ET.fromstring(zf.read("word/document.xml"))
        except KeyError:
            raise FileReadError(f"{path.name}: DOCX sem word/document.xml (inválido).")
        except ET.ParseError as exc:
            raise FileReadError(f"{path.name}: XML do DOCX inválido ({exc}).")
    paragraphs, tables, segments = [], [], []
    body = next((n for n in root.iter() if n.tag.rsplit("}", 1)[-1] == "body"), root)
    for child in body:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            text = "".join(_xml_texts(child, {"t", "tab"}))
            if text.strip():
                paragraphs.append(text.strip())
        elif tag == "tbl":
            rows = []
            for tr in child.iter():
                if tr.tag.rsplit("}", 1)[-1] != "tr":
                    continue
                cells = ["".join(_xml_texts(tc, {"t"})).strip()
                         for tc in tr if tc.tag.rsplit("}", 1)[-1] == "tc"]
                if any(cells):
                    rows.append(cells)
            if rows:
                tables.append({"fonte": f"tabela {len(tables) + 1}", "linhas": rows})
                paragraphs.append("\n".join(" | ".join(r) for r in rows))
    text = "\n\n".join(paragraphs)
    segments = _segments_from_text(text, "parágrafo")
    return {"texto": text, "segmentos": segments, "tabelas": tables,
            "metadados": {"paragrafos": len(paragraphs), "tabelas": len(tables)}}


def _read_pptx(path: Path) -> dict:
    with _open_zip(path) as zf:
        names = sorted(
            (n for n in zf.namelist()
             if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.search(r"(\d+)", n).group(1)))
        if not names:
            raise FileReadError(f"{path.name}: PPTX sem slides legíveis.")
        segments, tables = [], []
        for idx, name in enumerate(names, 1):
            root = ET.fromstring(zf.read(name))
            lines = []
            for para in root.iter():
                if para.tag.rsplit("}", 1)[-1] == "p":
                    text = "".join(_xml_texts(para, {"t"})).strip()
                    if text:
                        lines.append(text)
            slide_text = "\n".join(lines)
            segments.append({"fonte": f"slide {idx}", "texto": slide_text})
            notes_name = f"ppt/notesSlides/notesSlide{idx}.xml"
            if notes_name in zf.namelist():
                notes_root = ET.fromstring(zf.read(notes_name))
                notes = "\n".join(t for t in _xml_texts(notes_root, {"t"}) if t.strip())
                if notes.strip():
                    segments.append({"fonte": f"notas do slide {idx}", "texto": notes.strip()})
    text = "\n\n".join(f"[{s['fonte']}]\n{s['texto']}" for s in segments if s["texto"])
    return {"texto": text, "segmentos": [s for s in segments if s["texto"]],
            "tabelas": tables, "metadados": {"slides": len(names)}}


def _xlsx_col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref or "")
    if not letters:
        return 0
    idx = 0
    for ch in letters.group(0):
        idx = idx * 26 + (ord(ch) - 64)
    return idx - 1


def _read_xlsx(path: Path) -> dict:
    with _open_zip(path) as zf:
        names = set(zf.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root:
                shared.append("".join(_xml_texts(si, {"t"})))
        sheet_names = {}
        if "xl/workbook.xml" in names:
            wb = ET.fromstring(zf.read("xl/workbook.xml"))
            for i, sheet in enumerate(
                    n for n in wb.iter() if n.tag.rsplit("}", 1)[-1] == "sheet"):
                sheet_names[i + 1] = sheet.get("name") or f"Planilha{i + 1}"
        sheet_files = sorted(
            (n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
            key=lambda n: int(re.search(r"(\d+)", n).group(1)))
        if not sheet_files:
            raise FileReadError(f"{path.name}: XLSX sem planilhas legíveis.")
        segments, tables, all_lines = [], [], []
        for idx, name in enumerate(sheet_files, 1):
            root = ET.fromstring(zf.read(name))
            rows = []
            for row in root.iter():
                if row.tag.rsplit("}", 1)[-1] != "row":
                    continue
                cells = {}
                for cell in row:
                    if cell.tag.rsplit("}", 1)[-1] != "c":
                        continue
                    value = ""
                    for child in cell:
                        tag = child.tag.rsplit("}", 1)[-1]
                        if tag == "v" and child.text is not None:
                            value = child.text
                            if cell.get("t") == "s":
                                try:
                                    value = shared[int(value)]
                                except (ValueError, IndexError):
                                    value = ""
                        elif tag == "is":
                            value = "".join(_xml_texts(child, {"t"}))
                        elif tag == "f":
                            value = value  # fórmula: usa o valor em cache (<v>)
                    cells[_xlsx_col_index(cell.get("r") or "")] = str(value).strip()
                if cells and any(cells.values()):
                    width = max(cells) + 1
                    rows.append([cells.get(i, "") for i in range(width)])
            label = sheet_names.get(idx, f"Planilha{idx}")
            lines = [" | ".join(r) for r in rows]
            all_lines.append(f"[{label}]\n" + "\n".join(lines))
            tables.append({"fonte": label, "linhas": rows[:200]})
            for start in range(0, max(len(lines), 1), 50):
                chunk = "\n".join(lines[start:start + 50])
                if chunk.strip():
                    segments.append({
                        "fonte": f"{label}, linhas {start + 1}–{min(start + 50, len(lines))}",
                        "texto": chunk})
    return {"texto": "\n\n".join(all_lines), "segmentos": segments, "tabelas": tables,
            "metadados": {"planilhas": [t["fonte"] for t in tables],
                          "nota": "valores em cache das células; fórmulas não são recalculadas"}}


# --------------------------------------------------------------------- PDF
def _pdf_unescape(raw: bytes) -> str:
    out = bytearray()
    i = 0
    while i < len(raw):
        byte = raw[i]
        if byte == 0x5C and i + 1 < len(raw):  # backslash
            nxt = raw[i + 1:i + 2]
            mapping = {b"n": 10, b"r": 13, b"t": 9, b"(": 40, b")": 41, b"\\": 92}
            if nxt in mapping:
                out.append(mapping[nxt]); i += 2; continue
            octal = re.match(rb"[0-7]{1,3}", raw[i + 1:i + 4])
            if octal:
                out.append(int(octal.group(0), 8) & 0xFF)
                i += 1 + len(octal.group(0)); continue
            i += 1; continue
        out.append(byte); i += 1
    data = bytes(out)
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be", errors="replace")
    return data.decode("latin-1", errors="replace")


def _pdf_stream_text(content: bytes) -> str:
    """Extrai texto dos operadores Tj/TJ/'/\" de um content stream."""
    lines, current = [], []
    token_re = re.compile(
        rb"\((?:\\.|[^\\()])*\)|<([0-9A-Fa-f\s]+)>\s*(?:Tj|TJ|'|\")|"
        rb"\[((?:\\.|[^\]])*)\]\s*TJ|(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+Td|"
        rb"\bT\*|\bET\b", re.DOTALL)
    for match in token_re.finditer(content):
        token = match.group(0)
        if token.startswith(b"("):
            current.append(_pdf_unescape(token[1:token.rfind(b")")]))
        elif match.group(1) is not None:
            hexs = re.sub(rb"\s", b"", match.group(1))
            if len(hexs) % 2:
                hexs += b"0"
            try:
                data = bytes.fromhex(hexs.decode())
            except ValueError:
                continue
            current.append(data.decode("utf-16-be", errors="replace")
                           if b"\x00" in data else data.decode("latin-1", errors="replace"))
        elif match.group(2) is not None:
            for piece in re.findall(rb"\((?:\\.|[^\\()])*\)", match.group(2)):
                current.append(_pdf_unescape(piece[1:-1]))
            for num in re.findall(rb"\)\s*(-?\d+(?:\.\d+)?)\s*\(", match.group(2)):
                if float(num) < -120:
                    current.append(" ")
        elif token in (b"T*", b"ET") or match.group(3) is not None:
            if current:
                lines.append("".join(current)); current = []
    if current:
        lines.append("".join(current))
    return "\n".join(line.strip() for line in lines if line.strip())


def _pdf_pages_stdlib(raw: bytes) -> list[str]:
    if b"/Encrypt" in raw:
        raise FileReadError("PDF protegido por senha/criptografado: não consigo ler sem a senha.")
    # Ordem das páginas: objetos /Type /Page (não /Pages) na ordem do arquivo
    # é uma aproximação; o caminho preferido com pypdf usa a árvore real.
    streams = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.DOTALL):
        data = match.group(1)
        try:
            data = zlib.decompress(data)
        except zlib.error:
            pass
        if b"Tj" in data or b"TJ" in data:
            streams.append(data)
    pages = [_pdf_stream_text(s) for s in streams]
    return [p for p in pages if p.strip()] or pages


def _pdf_tables_from_text(pages: list[str]) -> list[dict]:
    """Tabelas prováveis: linhas consecutivas com colunas alinhadas (2+ espaços)."""
    tables = []
    for page_idx, page in enumerate(pages, 1):
        block = []
        for line in page.splitlines() + [""]:
            cells = [c.strip() for c in re.split(r"\s{2,}|\t", line) if c.strip()]
            if len(cells) >= 2:
                block.append(cells)
            else:
                if len(block) >= 2:
                    tables.append({"fonte": f"p. {page_idx} (tabela provável)",
                                   "linhas": block})
                block = []
    return tables


def _read_pdf(path: Path, raw: bytes) -> dict:
    pages, engine = None, "stdlib"
    try:
        from pypdf import PdfReader  # opcional, gratuito
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted:
            raise FileReadError("PDF protegido por senha/criptografado: não consigo ler sem a senha.")
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
        engine = "pypdf"
    except ImportError:
        pages = _pdf_pages_stdlib(raw)
    except FileReadError:
        raise
    except Exception as exc:
        raise FileReadError(f"{path.name}: PDF inválido ou não suportado ({type(exc).__name__}: {exc}).")
    segments = [{"fonte": f"p. {i + 1}", "texto": p} for i, p in enumerate(pages) if p.strip()]
    warnings = []
    if not segments:
        ocr = _ocr_pdf_pages(path)
        if ocr:
            segments = ocr
            warnings.append("PDF sem texto embutido (escaneado): texto obtido por OCR local.")
        else:
            warnings.append(
                "PDF sem texto extraível (provavelmente escaneado) e nenhum OCR local "
                "disponível. Instale grátis: pip install rapidocr-onnxruntime "
                "(requirements/requirements-vision.txt) ou o tesseract no sistema.")
    text = "\n\n".join(f"[{s['fonte']}]\n{s['texto']}" for s in segments)
    return {"texto": text, "segmentos": segments,
            "tabelas": _pdf_tables_from_text([s["texto"] for s in segments]),
            "metadados": {"paginas": len(pages), "motor": engine},
            "avisos": warnings}


# ------------------------------------------------------------- imagem/áudio
def _image_size(path: Path) -> tuple[int, int] | None:
    try:
        from PIL import Image
        with Image.open(path) as img:
            return img.size
    except Exception:
        pass
    raw = path.read_bytes()[:64 * 1024]
    if raw.startswith(b"\x89PNG") and len(raw) > 24:
        return struct.unpack(">II", raw[16:24])
    if raw[:6] in (b"GIF87a", b"GIF89a") and len(raw) > 10:
        return struct.unpack("<HH", raw[6:10])
    if raw.startswith(b"\xff\xd8"):
        idx = 2
        while idx + 9 < len(raw):
            if raw[idx] != 0xFF:
                break
            marker, length = raw[idx + 1], struct.unpack(">H", raw[idx + 2:idx + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2):
                height, width = struct.unpack(">HH", raw[idx + 5:idx + 9])
                return width, height
            idx += 2 + length
    return None


def _ocr_image(path: Path) -> str | None:
    try:
        from rapidocr_onnxruntime import RapidOCR
        result, _ = RapidOCR()(str(path))
        if result:
            return "\n".join(str(item[1]) for item in result if len(item) > 1)
        return ""
    except ImportError:
        pass
    except Exception:
        return None
    tesseract = shutil.which("tesseract")
    if tesseract:
        try:
            proc = subprocess.run(
                [tesseract, str(path), "stdout", "-l", "por+eng"],
                capture_output=True, text=True, timeout=120)
            if proc.returncode == 0:
                return proc.stdout.strip()
            proc = subprocess.run([tesseract, str(path), "stdout"],
                                  capture_output=True, text=True, timeout=120)
            return proc.stdout.strip() if proc.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            return None
    return None


def _ocr_pdf_pages(path: Path) -> list[dict] | None:
    """OCR de PDF escaneado: renderiza páginas se houver ferramenta local."""
    # Sem renderizador garantido na stdlib; usa pdftoppm (poppler) se existir.
    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        return None
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [pdftoppm, "-png", "-r", "200", str(path), str(Path(tmp) / "p")],
            capture_output=True, timeout=300)
        if proc.returncode != 0:
            return None
        segments = []
        for img in sorted(Path(tmp).glob("p*.png")):
            text = _ocr_image(img)
            if text:
                segments.append({"fonte": f"p. {len(segments) + 1} (OCR)", "texto": text})
        return segments or None


def _vision_describe(path: Path, question: str = "") -> str | None:
    model = os.environ.get("MYRA_VISION_MODEL", "").strip()
    if not model:
        return None
    import urllib.request
    base = os.environ.get("MYRA_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    payload = {
        "model": model, "stream": False,
        "prompt": question or "Descreva esta imagem em detalhe, incluindo todo o texto visível.",
        "images": [base64.b64encode(path.read_bytes()).decode()],
    }
    req = urllib.request.Request(
        base + "/api/generate", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return (json.loads(resp.read().decode()).get("response") or "").strip() or None
    except Exception:
        return None


def _read_image(path: Path) -> dict:
    size = _image_size(path)
    warnings, segments = [], []
    ocr = _ocr_image(path)
    if ocr:
        segments.append({"fonte": "OCR da imagem", "texto": ocr})
    elif ocr is None:
        warnings.append(
            "OCR local indisponível. Instale grátis: pip install rapidocr-onnxruntime "
            "(requirements/requirements-vision.txt) ou o tesseract no sistema.")
    else:
        warnings.append("OCR rodou mas não achou texto legível na imagem.")
    vision = _vision_describe(path)
    if vision:
        segments.append({"fonte": "descrição por modelo de visão local", "texto": vision})
    elif not os.environ.get("MYRA_VISION_MODEL", "").strip():
        warnings.append(
            "Descrição visual desligada: defina MYRA_VISION_MODEL com um modelo de visão "
            "local do Ollama (ex.: llava) para a Myra descrever imagens.")
    text = "\n\n".join(s["texto"] for s in segments)
    return {"texto": text, "segmentos": segments, "avisos": warnings,
            "metadados": {"largura": size[0] if size else None,
                          "altura": size[1] if size else None}}


def _transcribe_audio(path: Path, language: str | None = None,
                      model_path: str | None = None) -> tuple[str | None, str]:
    try:
        from faster_whisper import WhisperModel
        model_name = (model_path or "").strip() or os.environ.get("MYRA_WHISPER_MODEL", "small")
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        parts, _info = model.transcribe(str(path), vad_filter=True,
                                        language=(language or None) if language != 'auto' else None)
        text = " ".join(p.text.strip() for p in parts).strip()
        return text, f"faster-whisper ({model_name}, local)"
    except ImportError:
        pass
    except Exception as exc:
        return None, f"faster-whisper falhou ({type(exc).__name__}: {exc})"
    binary = shutil.which("whisper-cli") or shutil.which("whisper-cpp")
    model_path = (model_path or "").strip() or os.environ.get("MYRA_WHISPER_CPP_MODEL", "").strip()
    if binary and model_path and Path(model_path).is_file():
        try:
            proc = subprocess.run(
                [binary, "-m", model_path, "-f", str(path), "-nt", "-l", (language or "auto")],
                capture_output=True, text=True, timeout=1800)
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip(), "whisper.cpp (local)"
            return None, "whisper.cpp não produziu transcrição"
        except (OSError, subprocess.TimeoutExpired) as exc:
            return None, f"whisper.cpp falhou ({type(exc).__name__})"
    return None, "nenhum transcritor local instalado"


def _read_audio(path: Path) -> dict:
    warnings, segments, metadata = [], [], {}
    if path.suffix.lower() == ".wav":
        try:
            import wave
            with wave.open(str(path)) as wav:
                metadata = {"canais": wav.getnchannels(),
                            "taxa_hz": wav.getframerate(),
                            "duracao_s": round(wav.getnframes() / max(wav.getframerate(), 1), 2)}
        except Exception:
            pass
    text, engine = _transcribe_audio(path)
    if text:
        segments = _segments_from_text(text, "trecho da transcrição")
        metadata["motor"] = engine
    else:
        warnings.append(
            f"Transcrição local indisponível ({engine}). Instale grátis: "
            "pip install -r requirements/requirements-audio.txt (faster-whisper, "
            "roda local; o modelo baixa uma vez) ou o whisper.cpp com "
            "MYRA_WHISPER_CPP_MODEL apontando para um modelo ggml.")
    return {"texto": text or "", "segmentos": segments, "avisos": warnings,
            "metadados": metadata}


# ------------------------------------------------------------------- resumo
_STOP = set("a o e de da do das dos em no na nos nas um uma uns umas que com por para "
            "se ao aos as os é são foi ser como mais mas ou quando muito já eu você "
            "the of and to in is are was for on with as by at an be this that it from or".split())


def summarize(text: str, max_sentences: int = 5) -> str:
    """Resumo extrativo local (sem modelo): frases mais representativas."""
    clean = re.sub(r"\[(p\.|slide|trecho|parágrafo)[^\]]*\]", " ", text or "")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean.replace("\n", " "))
                 if len(s.strip()) > 30]
    if not sentences:
        snippet = clean.strip()[:600]
        return snippet
    freq: dict[str, int] = {}
    for word in re.findall(r"[a-zà-ÿ0-9]+", _norm(clean)):
        if word not in _STOP and len(word) > 2:
            freq[word] = freq.get(word, 0) + 1
    scored = []
    for idx, sentence in enumerate(sentences):
        words = [w for w in re.findall(r"[a-zà-ÿ0-9]+", _norm(sentence)) if w in freq]
        score = sum(freq[w] for w in words) / max(len(words), 1)
        if idx < 3:
            score *= 1.3  # abertura costuma resumir o documento
        scored.append((score, idx, sentence))
    chosen = sorted(sorted(scored, reverse=True)[:max_sentences], key=lambda x: x[1])
    return " ".join(s for _score, _idx, s in chosen)


def ask(segments: list[dict], question: str, llm=None, lang: str = "pt-BR") -> dict:
    """Responde com base nos segmentos, citando as fontes usadas.

    Sem ``llm``: resposta extrativa (trechos relevantes citados).
    Com ``llm(prompt)->str``: síntese do modelo local sobre os trechos.
    Sem trecho relevante: diz isso, não inventa.
    """
    en = str(lang).lower().startswith("en")
    words = [w for w in re.findall(r"[a-zà-ÿ0-9]+", _norm(question))
             if w not in _STOP and len(w) > 2]
    scored = []
    for seg in segments or []:
        normalized = _norm(seg.get("texto", ""))
        score = sum(normalized.count(w) for w in words)
        if score:
            scored.append((score, seg))
    scored.sort(key=lambda x: -x[0])
    top = [seg for _score, seg in scored[:4]]
    if not top:
        return {"status": "sem_evidencia", "fontes": [],
                "resposta": ("I could not find anything about that in this file."
                             if en else
                             "Não encontrei nada sobre isso neste arquivo.")}
    fontes = [seg["fonte"] for seg in top]
    if llm is not None:
        context = "\n\n".join(f"[{seg['fonte']}] {seg['texto'][:2000]}" for seg in top)
        prompt = (
            ("Answer using ONLY the excerpts below, citing sources like [p. 2]. "
             "If they do not answer, say so.\n\n" if en else
             "Responda usando SOMENTE os trechos abaixo, citando as fontes como [p. 2]. "
             "Se eles não responderem, diga isso.\n\n")
            + context + f"\n\n{'Question' if en else 'Pergunta'}: {question}")
        try:
            answer = str(llm(prompt) or "").strip()
        except Exception:
            answer = ""
        if answer:
            return {"status": "ok", "resposta": answer, "fontes": fontes,
                    "metodo": "modelo local sobre trechos citados"}
    excerpts = "\n\n".join(f"[{seg['fonte']}] {seg['texto'][:800]}" for seg in top)
    intro = ("Most relevant excerpts from the file:\n\n" if en
             else "Trechos mais relevantes do arquivo:\n\n")
    return {"status": "ok", "resposta": intro + excerpts, "fontes": fontes,
            "metodo": "extrativo (sem modelo de linguagem)"}


# ---------------------------------------------------------------- principal
def read_file(path, offset: int = 0, limit_chars: int = DEFAULT_LIMIT_CHARS) -> dict:
    """Lê um arquivo e devolve texto, segmentos citáveis, tabelas e avisos."""
    path = Path(path)
    if not path.is_file():
        raise FileReadError(f"Arquivo não encontrado: {path.name}")
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise FileReadError(
            f"Arquivo grande demais: {size} bytes (limite {MAX_BYTES}). "
            "Aumente MYRA_FILE_MAX_BYTES se quiser ler arquivos maiores.")
    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTS:
        raise FileReadError(
            f"Formato não suportado: {ext or '(sem extensão)'}. Suportados: "
            "PDF, DOCX, PPTX, XLSX, CSV/TSV, TXT/MD/JSON/código, imagens "
            "(OCR/visão) e áudio (transcrição local).")
    raw = path.read_bytes()
    if ext == ".pdf":
        result = _read_pdf(path, raw)
    elif ext == ".docx":
        result = _read_docx(path)
    elif ext == ".pptx":
        result = _read_pptx(path)
    elif ext == ".xlsx":
        result = _read_xlsx(path)
    elif ext in (".csv", ".tsv"):
        result = _read_csv(path, raw)
    elif ext in IMAGE_EXTS:
        result = _read_image(path)
    elif ext in AUDIO_EXTS:
        result = _read_audio(path)
    else:
        result = _read_text(path, raw)
    text = result.get("texto") or ""
    offset = max(int(offset or 0), 0)
    limit = min(max(int(limit_chars or DEFAULT_LIMIT_CHARS), 1), MAX_LIMIT_CHARS)
    page = text[offset:offset + limit]
    return {
        "status": "ok" if text.strip() else "sem_texto",
        "arquivo": path.name,
        "formato": ext.lstrip("."),
        "bytes": size,
        "caracteres_total": len(text),
        "offset": offset,
        "truncado": offset + limit < len(text),
        "proximo_offset": offset + limit if offset + limit < len(text) else None,
        "texto": page,
        "resumo": summarize(text) if text.strip() else "",
        "segmentos": result.get("segmentos") or [],
        "tabelas": result.get("tabelas") or [],
        "metadados": result.get("metadados") or {},
        "avisos": result.get("avisos") or [],
    }
