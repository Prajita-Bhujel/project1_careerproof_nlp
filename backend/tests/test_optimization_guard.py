"""Stage 10: suggestions never add unsupported skills, numbers or achievements."""

from pathlib import Path

from careerproof.pipeline.normalization import get_lexicon
from careerproof.pipeline.optimization import is_evidence_constrained

from helpers import run

SAMPLES = Path(__file__).resolve().parent.parent / "careerproof" / "samples"


def test_guard_rejects_new_skill_without_evidence():
    lx = get_lexicon()
    allowed = {"python", "django"}
    assert is_evidence_constrained("Built an app with Django.", "Built an app with Django (Python).", allowed, lx)
    assert not is_evidence_constrained("Built an app with Django.", "Built an app with Django and AWS.", allowed, lx)


def test_guard_rejects_invented_numbers_but_allows_placeholders():
    lx = get_lexicon()
    assert not is_evidence_constrained("Built an app.", "Built an app used by 500 students.", set(), lx)
    assert is_evidence_constrained("Built an app.", "Built an app [used by how many people?].", set(), lx)
    assert is_evidence_constrained("Analysed results of 1,200 students.", "Analysed exam results of 1,200 students.", set(), lx)


def test_every_demo_suggestion_is_evidence_constrained():
    report = run((SAMPLES / "demo_cv.txt").read_text(encoding="utf-8"), (SAMPLES / "demo_jd.txt").read_text(encoding="utf-8"))
    lx = get_lexicon()
    cv_skills = set()
    for seg in report.cv_segments:
        for m in lx.find_technical(seg.text):
            cv_skills.add(m.skill_id)
            cv_skills |= set(lx.get(m.skill_id).implies)
    missing_terms = {k.term for k in report.avoid_keywords}
    assert report.suggestions
    for s in report.suggestions:
        assert is_evidence_constrained(s.original, s.proposed, cv_skills, lx), s
        for term in missing_terms:
            assert term not in s.proposed


def test_weak_verbs_get_honest_alternatives():
    jd = "Requirements\n- Python programming.\n- Web development with Flask."
    cv = """Test Candidate
SKILLS
Python, Flask
PROJECTS
Library Portal
- Worked on a Flask web portal for the college library with search and book reservations.
"""
    report = run(cv, jd)
    s = next(s for s in report.suggestions if s.kind == "stronger_verb")
    assert s.proposed.startswith("[Built / Developed / Contributed to]")
    assert s.caution


def test_summary_only_names_strongly_supported_skills():
    report = run((SAMPLES / "demo_cv.txt").read_text(encoding="utf-8"), (SAMPLES / "demo_jd.txt").read_text(encoding="utf-8"))
    summary = next(s for s in report.suggestions if s.kind == "summary")
    status = {r.name: e.status.value for r, e in zip(report.requirements, report.evaluations)}
    lx = get_lexicon()
    named = {lx.name(m.skill_id) for m in lx.find_technical(summary.proposed.split("[")[0])}
    for name in named:
        if name in status:
            assert status[name] == "strongly_supported", name
