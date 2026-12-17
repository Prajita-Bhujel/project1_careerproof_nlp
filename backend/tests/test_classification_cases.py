"""The five evidence cases from the project brief, plus the rules around them."""

from careerproof.models import ActionCategory, EvidenceStatus, GapType, RequirementPriority

from helpers import CV_HEADER, evaluation_for, run, status_of

JD = """Junior Developer Intern
Requirements
- Strong programming skills in Python.
- Experience with Docker.
- Knowledge of JavaScript.
- Experience with AWS.
- Understanding of machine learning.
"""


# -- Case 1: strong evidence ---------------------------------------------------

def test_case1_skill_listed_and_used_in_detailed_project_is_strongly_supported():
    cv = CV_HEADER + """
SKILLS
Python, SQL

PROJECTS
Attendance Tracker (Academic project)
- Developed a web-based attendance tracker in Python and Flask that records lecture attendance for 120 students.
"""
    report = run(cv, JD)
    ev = evaluation_for(report, "Python")
    assert ev.status == EvidenceStatus.STRONGLY_SUPPORTED
    assert ev.gap_type is None
    best = next(e for e in report.evidence if e.id == ev.best_evidence_id)
    assert best.strength.value == "direct"
    assert "Developed a web-based attendance tracker" in best.source_text
    assert best.location.section.value == "projects"


# -- Case 2: partial evidence -----------------------------------------------------

def test_case2_certificate_only_is_partially_supported_with_evidence_gap():
    cv = CV_HEADER + """
SKILLS
Python

CERTIFICATIONS
- Docker Fundamentals - Udemy (2024)
"""
    report = run(cv, JD)
    ev = evaluation_for(report, "Docker")
    assert ev.status == EvidenceStatus.PARTIALLY_SUPPORTED
    assert ev.gap_type == GapType.EVIDENCE_GAP
    assert "certification" in ev.explanation.lower()


def test_case2_related_technology_is_partial_and_never_treated_as_the_same():
    jd = "Requirements\n- Experience with PostgreSQL databases and SQL.\n- Good communication skills and teamwork."
    cv = CV_HEADER + """
PROJECTS
Inventory System
- Built an inventory system with MySQL and PHP, including stock alerts and monthly reports.
"""
    report = run(cv, jd)
    ev = evaluation_for(report, "PostgreSQL")
    assert ev.status == EvidenceStatus.PARTIALLY_SUPPORTED
    assert ev.gap_type == GapType.EVIDENCE_GAP
    assert "MySQL" in ev.explanation and "not the same" in ev.explanation
    # No suggestion may put PostgreSQL into the CV.
    for s in report.suggestions:
        assert "PostgreSQL" not in s.proposed


# -- Case 3: keyword-only claim ------------------------------------------------

def test_case3_skill_only_in_skills_list_is_claimed_only():
    cv = CV_HEADER + """
SKILLS
Python, JavaScript, Git

PROJECTS
Notes App
- Built a note-taking desktop app in Python with a SQLite database and search.
"""
    report = run(cv, JD)
    ev = evaluation_for(report, "JavaScript")
    assert ev.status == EvidenceStatus.CLAIMED_ONLY
    assert ev.gap_type == GapType.EVIDENCE_GAP
    assert "Skills section" in ev.explanation
    action = next(a for a in report.actions if ev.requirement_id in a.requirement_ids)
    assert action.category == ActionCategory.EXPLAIN_PRACTICAL_USE


def test_case3_self_description_in_summary_is_a_claim():
    jd = "Requirements\n- Excellent communication skills.\n- Python programming."
    cv = CV_HEADER + """
SUMMARY
Motivated graduate with excellent communication skills.

SKILLS
Python
"""
    report = run(cv, jd)
    assert status_of(report, "Communication") == EvidenceStatus.CLAIMED_ONLY


# -- Case 4: missing requirement -----------------------------------------------

def test_case4_requirement_not_in_cv_is_missing_skill_gap():
    cv = CV_HEADER + """
SKILLS
Python

PROJECTS
Calculator
- Developed a scientific calculator in Python with a Tkinter interface and unit conversions.
"""
    report = run(cv, JD)
    ev = evaluation_for(report, "AWS")
    assert ev.status == EvidenceStatus.MISSING
    assert ev.gap_type == GapType.SKILL_GAP
    assert ev.evidence_ids == []
    assert any(k.term == "AWS" for k in report.avoid_keywords)
    assert "not mean you lack the ability" in report.gaps.note
    action = next(a for a in report.actions if ev.requirement_id in a.requirement_ids)
    assert action.category == ActionCategory.DEVELOP_COMPETENCY
    assert action.tier == 4


# -- Case 5: presentation gap ----------------------------------------------------

def test_case5_evidence_that_never_names_the_skill_is_a_presentation_gap():
    cv = CV_HEADER + """
SKILLS
Python, Git

PROJECTS
Review Sentiment Classifier
- Built a sentiment classifier with scikit-learn that labels 2,000 product reviews as positive or negative.
"""
    report = run(cv, JD)
    ev = evaluation_for(report, "machine learning")
    assert ev.status == EvidenceStatus.PARTIALLY_SUPPORTED
    assert ev.gap_type == GapType.PRESENTATION_GAP
    assert any("never named" in p for p in ev.presentation_issues)
    action = next(a for a in report.actions if ev.requirement_id in a.requirement_ids)
    assert action.category == ActionCategory.HIGHLIGHT_EXISTING
    assert action.tier == 1
    assert action.rank == 1  # highlighting existing evidence comes first


def test_case5_strong_skill_missing_from_skills_section_is_a_presentation_gap():
    cv = CV_HEADER + """
SKILLS
Python, Git

PROJECTS
Container Deploy
- Containerised a Flask API with Docker and wrote a compose file to run it with PostgreSQL locally.
"""
    report = run(cv, JD)
    ev = evaluation_for(report, "Docker")
    assert ev.status == EvidenceStatus.STRONGLY_SUPPORTED
    assert ev.gap_type == GapType.PRESENTATION_GAP
    add = next(s for s in report.suggestions if s.kind == "add_to_skills" and ev.requirement_id in s.requirement_ids)
    assert add.original == "Python, Git" and add.proposed.endswith("Docker")


def test_case5_brief_project_mention_is_presentation_gap_with_describe_work():
    jd = "Requirements\n- Understanding of REST APIs.\n- Python."
    cv = CV_HEADER + """
SKILLS
Python

PROJECTS
Weather App
- REST API project.
"""
    report = run(cv, jd)
    ev = evaluation_for(report, "REST")
    assert ev.status == EvidenceStatus.PARTIALLY_SUPPORTED
    assert ev.gap_type == GapType.PRESENTATION_GAP
    s = next(s for s in report.suggestions if s.kind == "describe_work")
    assert s.original == "REST API project."
    assert s.placeholders  # the candidate supplies the facts


# -- Rules around the cases ------------------------------------------------------

def test_alternatives_accept_either_option():
    jd = "Requirements\n- Experience building web applications with Django or Flask.\n- Python."
    cv = CV_HEADER + """
PROJECTS
Blog Engine
- Developed a blog engine with Flask and SQLite, with user login, comments and an admin page.
"""
    report = run(cv, jd)
    req = next(r for r in report.requirements if r.details.get("alternatives"))
    assert set(req.details["skill_ids"]) == {"django", "flask"}
    assert status_of(report, "Django or Flask") == EvidenceStatus.STRONGLY_SUPPORTED
    assert not any(r.name == "Django" for r in report.requirements)


def test_priority_is_decided_per_clause():
    jd = "Requirements\n- Working knowledge of SQL and relational databases (PostgreSQL preferred).\n- Docker is a plus."
    cv = CV_HEADER + "\nSKILLS\nSQL\n"
    report = run(cv, jd)
    pri = {r.name: r.priority for r in report.requirements}
    assert pri["SQL"] == RequirementPriority.REQUIRED
    assert pri["PostgreSQL"] == RequirementPriority.PREFERRED
    assert pri["Docker"] == RequirementPriority.PREFERRED


def test_preferred_section_makes_requirements_preferred():
    jd = "Requirements\n- Python programming.\n\nNice to have\n- Kubernetes.\n- Linux."
    report = run(CV_HEADER + "\nSKILLS\nPython\n", jd)
    pri = {r.name: r.priority for r in report.requirements}
    assert pri["Python"] == RequirementPriority.REQUIRED
    assert pri["Kubernetes"] == RequirementPriority.PREFERRED


def test_skill_named_as_event_topic_is_not_direct_evidence():
    jd = "Requirements\n- Python programming.\n- Teamwork."
    cv = CV_HEADER + """
VOLUNTEERING
Volunteer, Code Club | 2023
- Organised a Python workshop for 40 school students over two weekends.
"""
    report = run(cv, jd)
    assert status_of(report, "Python") == EvidenceStatus.PARTIALLY_SUPPORTED


def test_soft_skill_demonstrated_by_activity_is_strong():
    jd = "Requirements\n- Leadership skills.\n- Python."
    cv = CV_HEADER + """
PROJECTS
Campus Event App
- Led a team of 4 students to build an event registration app used during the college tech fest.
"""
    report = run(cv, jd)
    assert status_of(report, "Leadership") == EvidenceStatus.STRONGLY_SUPPORTED


def test_soft_skill_not_mentioned_is_missing():
    jd = "Requirements\n- Attention to detail.\n- Python."
    report = run(CV_HEADER + "\nSKILLS\nPython\n", jd)
    assert status_of(report, "Attention to detail") == EvidenceStatus.MISSING


def test_degree_in_progress_accepted_when_job_accepts_students():
    jd = "Requirements\n- Bachelor's degree in Computer Science or IT, or final-year students.\n- Python."
    cv = """Test Candidate
EDUCATION
BSc CSIT, Tribhuvan University | 2022 - Present
SKILLS
Python, Java, SQL, HTML, CSS, Git, Linux, Docker
"""
    report = run(cv, jd)
    assert status_of(report, "Bachelor") == EvidenceStatus.STRONGLY_SUPPORTED


def test_degree_in_progress_is_partial_when_job_wants_a_graduate():
    jd = "Requirements\n- Bachelor's degree in Computer Science.\n- Python."
    cv = """Test Candidate
EDUCATION
BSc CSIT, Tribhuvan University | 2022 - Present
SKILLS
Python, Java, SQL, HTML, CSS, Git, Linux, Docker
"""
    report = run(cv, jd)
    assert status_of(report, "Bachelor") == EvidenceStatus.PARTIALLY_SUPPORTED


def test_experience_years_against_short_internship():
    jd = "Requirements\n- 2+ years of experience in software development.\n- Python."
    cv = CV_HEADER + """
EXPERIENCE
Software Intern, Example Tech Pvt. Ltd. | Jun 2024 - Aug 2024
- Developed internal Python scripts that automated weekly sales report generation for the finance team.
"""
    report = run(cv, jd)
    assert status_of(report, "years") == EvidenceStatus.PARTIALLY_SUPPORTED


def test_missing_does_not_claim_inability():
    report = run(CV_HEADER + "\nSKILLS\nPython\n", JD)
    ev = evaluation_for(report, "AWS")
    assert "submitted CV" in ev.explanation
    assert "cannot" not in ev.explanation.lower()


def test_every_requirement_has_exactly_one_of_four_statuses():
    report = run(CV_HEADER + "\nSKILLS\nPython\n", JD)
    assert len(report.evaluations) == len(report.requirements)
    for ev in report.evaluations:
        assert ev.status in set(EvidenceStatus)
        assert ev.explanation


def test_certifications_and_languages():
    jd = """Cloud Support Intern
Requirements
- AWS Certified Cloud Practitioner is a plus.
- Fluency in English and Nepali.
- Relevant certifications are an advantage.
- Experience with Linux.
"""
    cv = CV_HEADER + """
SKILLS
Linux, Bash
CERTIFICATIONS
- AWS Certified Cloud Practitioner - Amazon Web Services (2024)
LANGUAGES
English (fluent), Nepali (native)
"""
    report = run(cv, jd)
    assert status_of(report, "AWS Certified Cloud Practitioner") == EvidenceStatus.STRONGLY_SUPPORTED
    assert status_of(report, "Relevant certification") == EvidenceStatus.STRONGLY_SUPPORTED
    assert status_of(report, "English") == EvidenceStatus.CLAIMED_ONLY  # self-reported, no test score
    assert status_of(report, "Nepali") == EvidenceStatus.CLAIMED_ONLY
    # The certification name does not also create a separate AWS skill requirement.
    assert not any(r.name == "AWS" for r in report.requirements)


def test_missing_named_certification_is_tier_five_and_names_no_provider():
    jd = "Requirements\n- CCNA certification is preferred.\n- Computer networking basics."
    report = run(CV_HEADER + "\nSKILLS\nPython\n", jd)
    ev = evaluation_for(report, "CCNA")
    assert ev.status == EvidenceStatus.MISSING
    action = next(a for a in report.actions if ev.requirement_id in a.requirement_ids)
    assert action.tier == 5
    assert "does not recommend providers" in action.reason
