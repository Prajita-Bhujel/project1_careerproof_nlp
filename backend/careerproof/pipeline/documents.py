"""Stage 2a: document extraction.

Reads PDF, DOCX and plain text into lines that keep their page and line
numbers, so every later conclusion can point back to where it came from.
Files are read from memory and never written to disk here.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from typing import Optional

from ..nlp.text import clean_text, strip_bullet, BULLET_CHARS


class DocumentError(Exception):
    """A document could not be analysed. ``code`` is stable for clients."""

    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass
class RawLine:
    text: str
    page: Optional[int]
    number: int
    is_bullet: bool = False
    marker: str = ""
    level: int = 0
    heading_hint: bool = False
    blank_before: bool = False


@dataclass
class ExtractedDocument:
    file_type: str
    filename: Optional[str]
    pages: Optional[int]
    lines: list[RawLine]
    links: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_URL = re.compile(r"(?:https?://|www\.)[^\s<>()\"']+|\b(?:github\.com|gitlab\.com|linkedin\.com|behance\.net|dribbble\.com|kaggle\.com)/[^\s<>()\"']+", re.I)


def detect_file_type(filename: str | None, data: bytes) -> str:
    """Decide the type from the bytes, not the name, and reject unsupported files."""
    head = data[:2048]
    name = (filename or "").lower()
    if head.lstrip().startswith(PDF_MAGIC) or PDF_MAGIC in head[:1024]:
        return "pdf"
    if head.startswith(ZIP_MAGIC):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" in z.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            pass
        raise DocumentError("unsupported_file", "This file is a ZIP archive but not a Word document. Upload a PDF or DOCX file.", 415)
    if head.startswith(OLE_MAGIC):
        raise DocumentError(
            "legacy_doc",
            "Older .doc files are not supported. Open the file in Word or Google Docs and save it as .docx or PDF.",
            415,
        )
    if name.endswith(".txt"):
        try:
            data.decode("utf-8")
            return "txt"
        except UnicodeDecodeError:
            raise DocumentError("unreadable_text", "This text file is not valid UTF-8 text.", 422)
    raise DocumentError("unsupported_file", "Unsupported file type. Upload a PDF or DOCX file, or paste your CV as text.", 415)


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------


def extract_pdf(data: bytes, filename: str | None, max_pages: int) -> ExtractedDocument:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            try:
                ok = reader.decrypt("")
            except Exception:
                ok = 0
            if not ok:
                raise DocumentError("encrypted_pdf", "This PDF is password-protected. Remove the password and upload it again.")
        page_count = len(reader.pages)
    except DocumentError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
        raise DocumentError("unreadable_pdf", "This PDF could not be read. It may be damaged. Try exporting it again or upload a DOCX.") from exc
    except Exception as exc:  # pypdf raises a variety of errors on malformed files
        raise DocumentError("unreadable_pdf", "This PDF could not be read. It may be damaged. Try exporting it again or upload a DOCX.") from exc

    if page_count == 0:
        raise DocumentError("empty_document", "This PDF has no pages.")
    if page_count > max_pages:
        raise DocumentError("too_many_pages", f"This PDF has {page_count} pages. CVs up to {max_pages} pages are supported.", 413)

    pages_text: list[str] = []
    links: list[str] = []
    warnings: list[str] = []
    empty_pages: list[int] = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        if len(re.sub(r"\s", "", text)) < 20:
            empty_pages.append(i)
        pages_text.append(text)
        try:
            for annot in page.get("/Annots") or []:
                obj = annot.get_object()
                action = obj.get("/A")
                if action is not None:
                    uri = action.get_object().get("/URI")
                    if uri:
                        links.append(str(uri))
        except Exception:
            pass

    total_chars = sum(len(re.sub(r"\s", "", t)) for t in pages_text)
    if total_chars < 80:
        raise DocumentError(
            "no_text_layer",
            "No selectable text was found in this PDF. It is probably a scanned image or a photo. "
            "CareerProof NP does not run OCR (text recognition), so upload a text-based PDF or DOCX, or paste your CV text instead.",
        )
    if empty_pages:
        warnings.append(
            "Page " + ", ".join(map(str, empty_pages)) + " had no selectable text (it may be an image) and was not analysed."
        )

    lines: list[RawLine] = []
    for page_no, text in enumerate(pages_text, start=1):
        lines.extend(_text_to_lines(text, page_no))
    lines = merge_wrapped_lines(lines, width_wrap=True)
    return ExtractedDocument("pdf", filename, page_count, lines, links=_dedupe(links), warnings=warnings)


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_R_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def extract_docx(data: bytes, filename: str | None) -> ExtractedDocument:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            total = sum(info.file_size for info in z.infolist())
            doc_xml = z.getinfo("word/document.xml").file_size
            if total > 60 * 1024 * 1024 or doc_xml > 25 * 1024 * 1024:
                raise DocumentError("document_too_large", "This Word document is too large to analyse.", 413)
    except DocumentError:
        raise
    except (zipfile.BadZipFile, KeyError) as exc:
        raise DocumentError("unreadable_docx", "This Word document could not be read. Try saving it again as .docx.") from exc

    try:
        import docx  # python-docx
        from docx.text.paragraph import Paragraph

        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise DocumentError("unreadable_docx", "This Word document could not be read. Try saving it again as .docx.") from exc

    rels = {}
    try:
        rels = {rid: rel.target_ref for rid, rel in document.part.rels.items() if "hyperlink" in rel.reltype}
    except Exception:
        pass

    lines: list[RawLine] = []
    links: list[str] = []
    seen_header: set[str] = set()
    number = 0

    # Contact details are sometimes placed in the page header.
    try:
        for section in document.sections[:1]:
            for p in section.header.paragraphs:
                text = clean_text(p.text)
                if text and text not in seen_header:
                    seen_header.add(text)
                    number += 1
                    lines.append(RawLine(text=text, page=None, number=number))
    except Exception:
        pass

    body = document.element.body
    prev_blank = False
    for el in body.iter(_W + "p"):
        if _inside_fallback(el):
            continue
        para = Paragraph(el, document)
        for hl in el.iter(_W + "hyperlink"):
            rid = hl.get(_R_ID)
            if rid and rid in rels:
                links.append(rels[rid])
        text = clean_text(para.text)
        if not text:
            prev_blank = True
            continue
        style = ""
        try:
            style = (para.style.name or "").lower() if para.style is not None else ""
        except Exception:
            style = ""
        ppr = el.find(_W + "pPr")
        num_pr = ppr.find(_W + "numPr") if ppr is not None else None
        level = 0
        if num_pr is not None:
            ilvl = num_pr.find(_W + "ilvl")
            if ilvl is not None:
                try:
                    level = int(ilvl.get(_W + "val", "0"))
                except ValueError:
                    level = 0
        for sub in text.split("\n"):
            sub = sub.strip()
            if not sub:
                continue
            stripped, had_marker = strip_bullet(sub)
            number += 1
            is_bullet = had_marker or num_pr is not None or "list" in style
            lines.append(
                RawLine(
                    text=stripped,
                    page=None,
                    number=number,
                    is_bullet=is_bullet,
                    marker=sub[0] if had_marker else ("docx" if is_bullet else ""),
                    level=level,
                    heading_hint=style.startswith("heading") or style == "title",
                    blank_before=prev_blank,
                )
            )
        prev_blank = False

    if not lines:
        raise DocumentError("empty_document", "This Word document contains no text.")
    return ExtractedDocument("docx", filename, None, lines, links=_dedupe(links))


def _inside_fallback(el) -> bool:
    parent = el.getparent()
    while parent is not None:
        if parent.tag == _MC_FALLBACK:
            return True
        parent = parent.getparent()
    return False


# ---------------------------------------------------------------------------
# Plain text
# ---------------------------------------------------------------------------


def extract_text_input(text: str, file_type: str = "text", filename: str | None = None) -> ExtractedDocument:
    lines = merge_wrapped_lines(_text_to_lines(text, None))
    if not lines:
        raise DocumentError("empty_document", "The CV text is empty.")
    return ExtractedDocument(file_type, filename, None, lines)


def extract_document(data: bytes, filename: str | None, max_pages: int) -> ExtractedDocument:
    kind = detect_file_type(filename, data)
    if kind == "pdf":
        doc = extract_pdf(data, filename, max_pages)
    elif kind == "docx":
        doc = extract_docx(data, filename)
    else:
        doc = extract_text_input(data.decode("utf-8"), "txt", filename)
    return doc


# ---------------------------------------------------------------------------
# Line handling shared by PDF and text
# ---------------------------------------------------------------------------


def _text_to_lines(text: str, page: Optional[int]) -> list[RawLine]:
    out: list[RawLine] = []
    blank = False
    number = 0
    for raw in clean_text(text).split("\n"):
        if not raw.strip():
            blank = True
            continue
        number += 1
        stripped, had_marker = strip_bullet(raw)
        if not stripped:
            continue
        out.append(
            RawLine(
                text=stripped,
                page=page,
                number=number,
                is_bullet=had_marker,
                marker=raw.strip()[0] if had_marker else "",
                blank_before=blank,
            )
        )
        blank = False
    return out


_CONTINUATION_END = re.compile(r"(?:,|-|–|&|\band|\bof|\bwith|\busing|\bthe|\bto|\bin|\bfor|\bon|\ba|\ban|\bvia|\bby|\bat|\bfrom|\bor)$", re.I)
_TERMINAL = (".", ":", ";", "!", "?")


def merge_wrapped_lines(lines: list[RawLine], width_wrap: bool = False) -> list[RawLine]:
    """Join lines that were wrapped in the middle of a sentence.

    ``width_wrap`` also joins a line onto a previous full-width line, which
    is how PDF text extraction breaks long bullets. Pasted text keeps its own
    line breaks, so only clear continuations are joined there.
    """
    if not lines:
        return lines
    lengths = sorted(len(l.text) for l in lines)
    wrap_width = lengths[int(len(lengths) * 0.85)] if len(lengths) > 4 else max(lengths)
    from .structure import looks_like_heading  # local import to avoid a cycle

    out: list[RawLine] = []
    for line in lines:
        prev = out[-1] if out else None
        if prev is not None and not line.is_bullet and not line.blank_before and prev.page == line.page:
            text = line.text
            hyphen_join = prev.text.endswith("-") and len(prev.text) > 1 and prev.text[-2].isalpha() and text[:1].islower()
            prev_heading = looks_like_heading(prev.text) or prev.heading_hint
            cur_heading = looks_like_heading(text) or line.heading_hint
            wraps = (
                text[:1].islower()
                or bool(_CONTINUATION_END.search(prev.text))
                or (
                    width_wrap
                    and len(prev.text) >= 0.8 * wrap_width
                    and not prev.text.endswith(_TERMINAL)
                    and len(prev.text) > 45
                )
            )
            if hyphen_join and not cur_heading:
                prev.text = prev.text[:-1] + text
                continue
            if wraps and not prev_heading and not cur_heading and not _starts_new_item(text):
                prev.text = prev.text + " " + text
                continue
        out.append(line)
    return out


_NEW_ITEM = re.compile(
    r"^(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\d{4}\s*[-–]|"
    r"(?:tech(?:nologies)?|tools|stack|skills used|languages used|github|link|gpa|cgpa|grade|percentage)\s*[:\-])",
    re.I,
)


_DATE_SPAN = re.compile(r"\b(?:19|20)\d{2}\s*(?:-|–|—|to)\s*(?:(?:19|20)\d{2}|present|current|now)\b", re.I)


def _starts_new_item(text: str) -> bool:
    return (
        bool(_NEW_ITEM.match(text))
        or " | " in text
        or bool(_DATE_SPAN.search(text))
        or bool(re.match(r"^[" + re.escape(BULLET_CHARS) + "]", text))
    )


def find_urls(text: str) -> list[str]:
    return [m.group(0).rstrip(".,;") for m in _URL.finditer(text)]


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out
