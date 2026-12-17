"""Write the fictional demo CV as PDF and DOCX into ../samples, for trying the upload flow.

Run from backend/:  .venv/Scripts/python scripts/make_samples.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from helpers import make_pdf  # noqa: E402

OUT = ROOT.parent / "samples"
HEADINGS = {"SUMMARY", "EDUCATION", "TECHNICAL SKILLS", "PROJECTS", "CERTIFICATIONS", "VOLUNTEERING", "LANGUAGES"}


def main() -> None:
    import docx

    OUT.mkdir(exist_ok=True)
    lines = (ROOT / "careerproof" / "samples" / "demo_cv.txt").read_text(encoding="utf-8").splitlines()

    pdf_lines = [l for l in lines if l.strip()]
    (OUT / "sample_cv_aarati_shrestha.pdf").write_bytes(make_pdf([pdf_lines[:34], pdf_lines[34:]]))

    document = docx.Document()
    for line in lines:
        text = line.strip()
        if not text:
            continue
        if text in HEADINGS:
            document.add_heading(text.title(), level=1)
        elif text.startswith("•"):
            document.add_paragraph(text.lstrip("• ").strip(), style="List Bullet")
        else:
            document.add_paragraph(text)
    document.save(OUT / "sample_cv_aarati_shrestha.docx")
    (OUT / "sample_job_description.txt").write_text(
        (ROOT / "careerproof" / "samples" / "demo_jd.txt").read_text(encoding="utf-8"), encoding="utf-8"
    )
    print("Wrote", ", ".join(p.name for p in sorted(OUT.iterdir())))


if __name__ == "__main__":
    main()
