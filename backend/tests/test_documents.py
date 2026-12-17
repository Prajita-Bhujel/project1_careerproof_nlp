"""Stage 2: PDF, DOCX and text extraction, structure and failure handling."""

import io

import pytest

from careerproof.models import SectionType
from careerproof.pipeline.documents import DocumentError, detect_file_type, extract_document
from careerproof.pipeline.structure import build_structure

from helpers import make_docx, make_pdf

PDF_LINES = [
    "Sita Gurung",
    "Pokhara, Nepal | sita.gurung@example.com",
    "TECHNICAL SKILLS",
    "Python, Django, Git",
    "PROJECTS",
    "Hostel Management System",
    "• Developed a hostel management system using Django and PostgreSQL to handle room allocation and fees for",
    "the campus hostel, used by the warden every week.",
    "• Wrote unit tests with pytest for the billing module.",
    "EDUCATION",
    "BSc CSIT, Tribhuvan University | 2021 - Present",
]


def test_pdf_text_bullets_sections_and_wrapped_lines():
    doc = extract_document(make_pdf([PDF_LINES]), "cv.pdf", 15)
    assert doc.file_type == "pdf" and doc.pages == 1
    cv = build_structure(doc)
    assert SectionType.SKILLS in cv.section_types and SectionType.PROJECTS in cv.section_types
    bullets = [s for s in cv.segments if s.kind == "bullet"]
    # The wrapped second line was joined back onto its bullet.
    assert any(s.text.endswith("used by the warden every week.") and s.text.startswith("Developed") for s in bullets)
    assert all(s.page == 1 for s in cv.segments)
    first = next(s for s in bullets if s.text.startswith("Developed"))
    assert first.entry_title == "Hostel Management System"


def test_scanned_pdf_without_text_is_rejected_clearly():
    with pytest.raises(DocumentError) as err:
        extract_document(make_pdf([[]], image_only=True), "scan.pdf", 15)
    assert err.value.code == "no_text_layer"
    assert "OCR" in err.value.message


def test_corrupt_pdf_is_rejected():
    with pytest.raises(DocumentError) as err:
        extract_document(b"%PDF-1.4\n garbage that is not a pdf", "bad.pdf", 15)
    assert err.value.code in ("unreadable_pdf", "no_text_layer", "empty_document")


def test_encrypted_pdf_is_rejected():
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(make_pdf([PDF_LINES]))).pages:
        writer.add_page(page)
    writer.encrypt(user_password="secret", owner_password="owner")
    buf = io.BytesIO()
    writer.write(buf)
    with pytest.raises(DocumentError) as err:
        extract_document(buf.getvalue(), "locked.pdf", 15)
    assert err.value.code == "encrypted_pdf"


def test_too_many_pages_is_rejected():
    with pytest.raises(DocumentError) as err:
        extract_document(make_pdf([PDF_LINES] * 3), "long.pdf", 2)
    assert err.value.code == "too_many_pages"


def test_docx_headings_bullets_and_tables():
    data = make_docx(
        [
            ("para", "Ram Thapa"),
            ("para", "ram.thapa@example.com"),
            ("heading", "Skills"),
            ("para", "Python, SQL, Power BI"),
            ("heading", "Projects"),
            ("para", "Sales Dashboard"),
            ("bullet", "Built a Power BI dashboard that tracks monthly sales for a local cooperative."),
        ],
        table=[["Certifications", ""], ["Google Data Analytics Certificate", "2024"]],
    )
    doc = extract_document(data, "cv.docx", 15)
    assert doc.file_type == "docx"
    cv = build_structure(doc)
    bullet = next(s for s in cv.segments if s.kind == "bullet")
    assert bullet.section == SectionType.PROJECTS and bullet.entry_title == "Sales Dashboard"
    assert any("Google Data Analytics" in s.text for s in cv.segments)


@pytest.mark.parametrize(
    "name, data, code",
    [
        ("cv.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 200, "legacy_doc"),
        ("cv.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 200, "unsupported_file"),
        ("cv.zip", b"PK\x03\x04" + b"\x00" * 200, "unsupported_file"),
    ],
)
def test_unsupported_files_are_rejected_by_content_not_name(name, data, code):
    with pytest.raises(DocumentError) as err:
        detect_file_type(name, data)
    assert err.value.code == code


def test_renamed_file_is_judged_by_its_bytes():
    assert detect_file_type("resume.docx", make_pdf([PDF_LINES])) == "pdf"


def test_document_without_headings_still_analysed_with_warning():
    from careerproof.pipeline.documents import extract_text_input

    text = "\n".join([
        "Hari Bahadur",
        "hari@example.com",
        "Kathmandu",
        "I am a computer engineering graduate.",
        "Developed a mobile app in Flutter for tracking bus arrivals in Kathmandu valley.",
        "Python, Java, Flutter, Firebase",
    ])
    cv = build_structure(extract_text_input(text))
    assert cv.warnings and "No standard section headings" in cv.warnings[0]
