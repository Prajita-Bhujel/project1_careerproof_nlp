"""Runs the eleven stages in order and reports progress as each one finishes.

``run_analysis`` is a generator: it yields a ``StageEvent`` when a stage has
actually completed, then the finished ``AnalysisReport``. The API streams
these events so the interface never shows progress that has not happened.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Iterator, Optional, Union

from ..config import Settings
from ..models import (
    AnalysisReport,
    DocumentInfo,
    EngineInfo,
    EvidenceStatus,
    JobRequirement,
    RequirementCategory,
    RequirementPriority,
)
from ..nlp.text import word_count
from .classification import classify
from .documents import DocumentError, ExtractedDocument
from .evidence import EvidenceMapper
from .gaps import assess, build_gap_analysis
from .normalization import get_lexicon
from .optimization import Optimizer
from .profile import extract_profile
from .recommendations import build_actions
from .report import build_summary
from .requirements import build_job_info, extract_requirements
from .structure import build_structure

STAGES: list[tuple[str, str]] = [
    ("reading_cv", "Reading your CV"),
    ("profile", "Extracting your candidate profile"),
    ("requirements", "Understanding the job requirements"),
    ("evidence", "Mapping supporting evidence"),
    ("classification", "Classifying each requirement"),
    ("recommendations", "Preparing your improvement plan"),
]


@dataclass
class StageEvent:
    key: str
    label: str
    index: int
    total: int
    elapsed_ms: int


@dataclass
class AnalysisInput:
    document: ExtractedDocument
    job_description: str
    job_title: Optional[str] = None
    company: Optional[str] = None
    is_demo: bool = False


# A requirement refiner (the optional LLM layer) takes the job description and
# the baseline requirements, and returns (requirements, notes).
Refiner = Callable[[str, list[JobRequirement]], tuple[list[JobRequirement], list[str], dict]]


def validate_job_description(text: str, settings: Settings) -> str:
    text = (text or "").strip()
    if not text:
        raise DocumentError("job_description_required", "Paste the job description you want to compare your CV against.", 422)
    if len(text) > settings.max_jd_chars:
        raise DocumentError("job_description_too_long", f"The job description is too long ({len(text):,} characters). Paste up to {settings.max_jd_chars:,} characters.", 413)
    if word_count(text) < settings.min_jd_words:
        raise DocumentError("job_description_too_short", "The job description is too short to analyse. Paste the full description, including its requirements.", 422)
    return text


def validate_cv(doc: ExtractedDocument, settings: Settings) -> None:
    text = doc.text
    if len(text) > settings.max_cv_chars:
        raise DocumentError("cv_too_long", f"The CV text is too long ({len(text):,} characters). CVs up to {settings.max_cv_chars:,} characters are supported.", 413)
    words = word_count(text)
    if words < settings.min_cv_words:
        raise DocumentError(
            "cv_too_short",
            f"Only {words} word{'' if words == 1 else 's'} could be read from the CV. If this is a scanned or image-based file, upload a text-based PDF or DOCX, or paste your CV text.",
            422,
        )


def run_analysis(inp: AnalysisInput, settings: Settings, refiner: Optional[Refiner] = None) -> Iterator[Union[StageEvent, AnalysisReport]]:
    lexicon = get_lexicon()
    started = time.perf_counter()
    total = len(STAGES)

    def event(i: int) -> StageEvent:
        key, label = STAGES[i]
        return StageEvent(key=key, label=label, index=i + 1, total=total, elapsed_ms=int((time.perf_counter() - started) * 1000))

    # Stage 1-2: input and document processing
    validate_cv(inp.document, settings)
    jd_text = validate_job_description(inp.job_description, settings)
    cv = build_structure(inp.document)
    yield event(0)

    # Stage 3: candidate profile
    profile = extract_profile(cv, lexicon)
    yield event(1)

    # Stage 4-5: job requirements, normalised against the skill lexicon
    requirements, job = extract_requirements(jd_text, lexicon)
    job = build_job_info(jd_text, job, inp.job_title, inp.company)
    engine = EngineInfo(mode="baseline")
    if refiner is not None:
        try:
            requirements, notes, meta = refiner(jd_text, requirements)
            engine.notes.extend(notes)
            if meta.get("used"):
                engine.mode = "baseline+llm"
                engine.llm_provider = meta.get("provider")
                engine.llm_model = meta.get("model")
        except Exception:  # the baseline result stands on its own
            engine.notes.append("The optional AI refinement step failed, so the baseline analysis was used on its own.")
    if not requirements:
        raise DocumentError(
            "no_requirements_found",
            "No skills or requirements could be identified in this job description. Paste the full description, including the requirements or qualifications section.",
            422,
        )
    jd_skill_ids = sorted({sid for r in requirements for sid in r.details.get("skill_ids", [])})
    named_certs = [r.name for r in requirements if r.category == RequirementCategory.CERTIFICATION and not r.details.get("generic")]
    for r in requirements:
        if r.category == RequirementCategory.CERTIFICATION and r.details.get("generic"):
            r.details["jd_skill_ids"] = jd_skill_ids
            r.details["jd_cert_names"] = named_certs
    yield event(2)

    # Stage 6: evidence mapping
    mapper = EvidenceMapper(cv, lexicon)
    evidence = {r.id: mapper.map(r) for r in requirements}
    yield event(3)

    # Stage 7-8: classification and gap analysis
    evaluations = {}
    for r in requirements:
        ev = classify(r, evidence[r.id], cv, profile)
        assess(r, ev, evidence[r.id])
        evaluations[r.id] = ev
    gaps = build_gap_analysis(requirements, evaluations)
    yield event(4)

    # Stage 9-11: optimisation, recommendations and the report
    optimizer = Optimizer(cv, mapper.features, lexicon, requirements, evaluations, evidence, profile, job)
    suggestions, avoid = optimizer.build()
    actions = build_actions(requirements, evaluations, evidence, optimizer)
    quick_wins = [a.requirement_names[0] for a in actions if a.tier == 1 and a.requirement_names]
    top_gaps = [g.requirement_name for g in gaps.skill_gaps if g.priority == RequirementPriority.REQUIRED] or [g.requirement_name for g in gaps.skill_gaps]
    summary = build_summary(requirements, evaluations, job, quick_wins, top_gaps)

    # Highlight spans for the evidence map.
    all_items = [i for r in requirements for i in evidence[r.id]]
    spans_by_segment: dict[str, list] = {}
    for item in all_items:
        spans_by_segment.setdefault(item.segment_id, []).extend(item.spans)
    for seg in cv.segments:
        seg.spans = sorted(spans_by_segment.get(seg.id, []), key=lambda s: (s.start, -s.end))

    doc = inp.document
    report = AnalysisReport(
        report_id=uuid.uuid4().hex,
        generated_at=datetime.now(timezone.utc),
        engine=engine,
        job=job,
        cv=DocumentInfo(
            filename=doc.filename,
            file_type=doc.file_type,  # type: ignore[arg-type]
            pages=doc.pages,
            characters=len(doc.text),
            words=word_count(doc.text),
            sections_detected=cv.section_types,
            warnings=doc.warnings + cv.warnings,
            is_demo=inp.is_demo,
        ),
        summary=summary,
        requirements=requirements,
        evaluations=[evaluations[r.id] for r in requirements],
        evidence=all_items,
        gaps=gaps,
        actions=actions,
        suggestions=suggestions,
        avoid_keywords=avoid,
        profile=profile,
        cv_segments=cv.segments,
    )
    yield event(5)
    yield report


def analyse(inp: AnalysisInput, settings: Settings, refiner: Optional[Refiner] = None) -> AnalysisReport:
    """Run every stage and return only the report."""
    result = None
    for item in run_analysis(inp, settings, refiner):
        if isinstance(item, AnalysisReport):
            result = item
    assert result is not None
    return result


def status_counts(report: AnalysisReport) -> dict[str, int]:
    return {s.value: sum(1 for e in report.evaluations if e.status == s) for s in EvidenceStatus}
