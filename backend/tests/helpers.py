"""Test fixtures built in code: small PDFs, DOCX files and analysis shortcuts."""

from __future__ import annotations

import io
from typing import Optional

from careerproof.config import Settings
from careerproof.models import AnalysisReport, EvidenceStatus, RequirementEvaluation
from careerproof.pipeline.documents import extract_text_input
from careerproof.pipeline.orchestrator import AnalysisInput, analyse


def make_pdf(pages: list[list[str]], image_only: bool = False) -> bytes:
    """A minimal valid PDF with one Helvetica text line per string (cp1252, so "•" works)."""

    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    objs: dict[int, bytes] = {}
    page_ids, content_ids = [], []
    next_id = 4
    for _ in pages:
        page_ids.append(next_id)
        content_ids.append(next_id + 1)
        next_id += 2
    objs[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[2] = f"<< /Type /Pages /Kids [{' '.join(f'{i} 0 R' for i in page_ids)}] /Count {len(pages)} >>".encode()
    objs[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    for pid, cid, lines in zip(page_ids, content_ids, pages):
        if image_only:
            stream = b"0 0 1 rg 100 100 200 200 re f"
        else:
            parts = ["BT", "/F1 10 Tf", "13 TL", "40 800 Td"]
            parts += [f"({esc(line)}) Tj T*" for line in lines]
            parts.append("ET")
            stream = "\n".join(parts).encode("cp1252")
        objs[pid] = f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>".encode()
        objs[cid] = f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for i in sorted(objs):
        offsets[i] = len(out)
        out += f"{i} 0 obj\n".encode() + objs[i] + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for i in sorted(objs):
        out += f"{offsets[i]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def make_docx(blocks: list[tuple[str, str]], table: Optional[list[list[str]]] = None) -> bytes:
    """blocks: (kind, text) with kind in heading, para, bullet."""
    import docx

    document = docx.Document()
    for kind, text in blocks:
        if kind == "heading":
            document.add_heading(text, level=1)
        elif kind == "bullet":
            document.add_paragraph(text, style="List Bullet")
        else:
            document.add_paragraph(text)
    if table:
        t = document.add_table(rows=len(table), cols=len(table[0]))
        for r, row in enumerate(table):
            for c, cell in enumerate(row):
                t.cell(r, c).text = cell
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def run(cv_text: str, jd_text: str, refiner=None) -> AnalysisReport:
    doc = extract_text_input(cv_text)
    # Test CVs are deliberately short; the real minimum is enforced in test_api.
    return analyse(AnalysisInput(doc, jd_text), Settings(min_cv_words=5, min_jd_words=3), refiner)


def evaluation_for(report: AnalysisReport, name_contains: str) -> RequirementEvaluation:
    req = next(r for r in report.requirements if name_contains.lower() in r.name.lower())
    return next(e for e in report.evaluations if e.requirement_id == req.id)


def status_of(report: AnalysisReport, name_contains: str) -> EvidenceStatus:
    return evaluation_for(report, name_contains).status


CV_HEADER = """Test Candidate
Kathmandu, Nepal | test.candidate@example.com | +977 9811111111

EDUCATION
Bachelor of Information Technology (BIT)
Example College, Kathmandu | 2021 - 2025
"""
